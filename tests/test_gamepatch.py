"""Gameplay presets (nhl27core/gamepatch.py) and the page that switches them and starts the game (app/presets_page.py).
Nothing here starts NHL 27; the game's own program is only read."""
import copy
import json
import os
import struct
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from nhl27core import gamepatch as GP, store  # noqa: E402

GAME = Path(os.environ.get("NHL27FM_TEST_GAME", "") or "no-game")            # the tests on the real program need the folder of the game


def preset(name="x", value=0.5, knob="gPuckCoefRest", version="01.003.001"):
    return {"name": name, "description": "", "game": "PPSA34063", "version": version,
            "changes": [{"name": knob, "label": "Puck bounce", "value": value}]}


class PresetFileTests(unittest.TestCase):
    def test_built_in_presets_load_and_agree(self):
        ps = [GP.load_preset(f) for f in sorted(GP.BUILT_IN.glob("*.nhl27preset"))]
        self.assertEqual([p["name"] for p in ps], ["Bounce only", "Bouncy puck"])
        self.assertEqual(GP.conflicts(ps), [])

    def test_bad_files_are_refused(self):
        good = json.loads((GP.BUILT_IN / "bounce-only.nhl27preset").read_text())
        bad = [b"", b"[]", b"\xff\xfe", b"{}"]
        for change in ({"format": 2}, {"changes": []}, {"changes": good["changes"] * 2}, {"changes": [{"kind": "rule", "name": "a", "value": 1}]},
                       {"changes": [{"kind": "gameplay", "name": "a", "value": "1"}]}, {"changes": 3}):
            bad.append(json.dumps({**good, **change}).encode())
        with tempfile.TemporaryDirectory() as d:
            for i, raw in enumerate(bad):
                f = Path(d) / f"{i}.nhl27preset"
                f.write_bytes(raw)
                with self.assertRaises(GP.Refused, msg=raw):
                    GP.load_preset(f)

    def test_files_from_other_people(self):
        base = json.loads((GP.BUILT_IN / "bounce-only.nhl27preset").read_text())
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "x.nhl27preset"

            def load(raw=None, **kw):
                f.write_text(raw if raw is not None else json.dumps({**base, **kw}))
                return GP.load_preset(f)
            p = load(name="<img src='http://x/y.png'>\u202e\n\x1b[31m" + "a" * 500, author="A\tB", description="d" * 9000, tested="yes")
            self.assertFalse(set("<>\n\x1b\u202e") & set(p["name"]))
            self.assertEqual((len(p["name"]), p["author"], len(p["description"]), p["tested"]), (60, "A B", 400, False))
            self.assertEqual(load()["author"], "")                         # a file from before there were authors
            one = base["changes"][0]
            for bad in ({"changes": [{**one, "name": "<b>x</b>"}]}, {"changes": [{**one, "name": 5}]}, {"changes": [{**one, "value": 10 ** 400}]}, {"changes": {}}, {"changes": None}, {"name": None, "format": 2}):
                with self.assertRaises(GP.Refused, msg=str(bad)):
                    load(**bad)
            for raw in ("[" * 100_000, "[]", "", '{"format": 1}', json.dumps(base)[:-1] + " " * GP.MAX_FILE + "}", json.dumps(base).replace("0.65", "NaN")):
                with self.assertRaises(GP.Refused):
                    load(raw)
            p = load(author="Me", mod_version="1.2", tested=True)
            back = GP.load_preset(GP.save_preset(Path(d) / "out", p["name"], p, p["description"], author=p["author"], mod_version=p["mod_version"], tested=p["tested"]))
            self.assertEqual(back, p)
            self.assertEqual(GP.file_stem("CON"), "con-preset")

    def test_conflicts(self):
        self.assertEqual(GP.conflicts([preset("a", .5), preset("b", .5)]), [])
        self.assertEqual(GP.conflicts([preset("a", .5), preset("b", .6)]), [("Puck bounce", "a", "b")])


class SmallProgramTests(unittest.TestCase):
    """A made-up program with one constructor call: what stands before it decides whether a switch can be turned on."""
    LEA_NAME = b"\x48\x8d\x15" + struct.pack("<i", 0x2000 - 0x1007)                 # lea rdx, [name]

    def program(self, *before, kind="bool"):
        code = self.LEA_NAME + b"".join(before)
        call = 0x1000 + len(code)
        g = GP.Game.__new__(GP.Game)
        code += b"\xe8" + struct.pack("<i", 0x1800 - call - 5)
        g.title, g.version = "PPSA34063", "01.003.001"
        g.m = code.ljust(0x1000, b"\xcc") + b"gTest\0".ljust(0x100, b"\0")
        g.segments = [(0x1000, 0x1000, 0, 5), (0x2000, 0x100, 0x1000, 4)]
        g.code, g._types = g.segments[0], {0x1800: kind}
        return g, call

    def test_a_switch_that_is_off(self):
        g, call = self.program(GP.OFF, b"\x45\x31\xc9")                              # xor r8d,r8d; xor r9d,r9d
        s = g.at_call(call)
        self.assertEqual((s.name, s.default, s.where), ("gTest", False, 0x1007))
        g.m = g.m.replace(GP.OFF, GP.ON)
        s = g.at_call(call)
        self.assertEqual((s.default, s.where), (True, 0x1007))

    def test_only_the_exact_instruction_used_for_the_default_alone(self):
        for what, before, kind in (("made in another register", (b"\x45\x31\xc9", b"\x45\x89\xc8"), "bool"),       # xor r9d,r9d; mov r8d,r9d
                                   ("copied from one that is changed later", (b"\x45\x31\xc9", b"\x45\x89\xc8", b"\x41\xb9" + bytes(4)), "bool"),
                                   ("also used for something else", (GP.OFF, b"\x45\x89\xc1"), "bool"),              # mov r9d,r8d
                                   ("a whole number", (GP.OFF, b"\x45\x31\xc9", b"\x6a\x00", b"\x6a\x09"), "int")):
            g, call = self.program(*before, kind=kind)
            s = g.at_call(call)
            self.assertEqual((s.default, s.where), (0, None), what)
            GP.takes(s, True if kind == "bool" else 1)                               # through a step of ours
        g, call = self.program(GP.ON, b"\x45\x31\xc9", kind="int")                   # only a part of a number: not understood
        self.assertIsNone(g.at_call(call))


@unittest.skipUnless((GAME / "eboot.bin").is_file(), "the game is not here")
class GameTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.game = GP.Game(GAME)
        cls.bouncy = GP.load_preset(GP.BUILT_IN / "bouncy-puck.nhl27preset")

    def copy(self):
        t = copy.copy(self.game)
        t._found, t._how = None, {}
        return t

    def test_bouncy_puck(self):
        d = GP.make(self.game, [self.bouncy, GP.load_preset(GP.BUILT_IN / "bounce-only.nhl27preset")])
        self.assertEqual(len(d["mods"][0]["memory"]), 3)
        t = self.copy()
        t.m = bytes(self.apply(d)[0])
        for c in self.bouncy["changes"]:
            self.assertAlmostEqual(t.setting(c["name"]).default, c["value"], 6)
        self.assertEqual((d["id"], d["version"], d["process"]), ("PPSA34063", "01.003.001", "eboot.bin"))

    def test_check_gives_the_games_own_numbers_or_the_reason(self):
        ok, old, far, unknown, kind, zero, twice = GP.check(self.game, [
            self.bouncy, preset(version="01.004.000"), preset(value=1.5), preset(knob="gNoSuch"), preset(value=True),
            preset(knob="gMinHopSpeedEffect"), preset(knob="gGoalieDumpPuckSpeed")])
        self.assertEqual({k: round(v, 4) for k, v in ok["defaults"].items()},
                         {"gPuckCoefRest": 0.35, "gPuckAngularDampingIce": 0.1, "gPuckAngularDamping": 0.008})
        self.assertEqual(ok["error"], "")
        for r, word in ((old, "01.004.000"), (far, "outside"), (unknown, "not set in the way"), (kind, "a number")):
            self.assertIn(word, r["error"])
        self.assertEqual((zero["error"], twice["error"]), ("", ""))
        with self.assertRaises(GP.Refused):
            GP.make(self.game, [preset(value=1.5)])
        with self.assertRaises(GP.Refused):
            GP.make(self.game, [preset("a", .5), preset("b", .65)])

    def apply(self, patch):
        """The game's program with a patch file applied, as a file's bytes, and the new memory."""
        m, new = bytearray(self.game.m), {}
        for e in patch["mods"][0]["memory"]:
            at, off, on = int(e["offset"], 16), bytes.fromhex(e["off"]), bytes.fromhex(e["on"])
            if at >= GP.NEW:
                new[at] = struct.unpack("<f", on)[0]
                continue
            p = self.game.place(at, len(off))
            self.assertEqual(m[p:p + len(off)], off)
            m[p:p + len(on)] = on
        return m, new

    def test_old_bytes_occur_once(self):
        """Faceoff takes the first place where a patch's first old bytes fit: a preset with one value must not fit elsewhere."""
        for knob, v in (("gPuckRolledBackMinFramesForRollbackShot", 7), ("gCFEnableEASHLInstruction", False), ("gPuckCoefRest", 0.6)):
            d = GP.make(self.game, [preset(knob=knob, value=v)])
            e = [x for x in d["mods"][0]["memory"] if set(x["off"]) != {"0"}]
            self.assertEqual((len(e), self.game.m.count(bytes.fromhex(e[0]["off"]))), (1, 1), knob)

    def test_whole_numbers_switches_and_new_decimals(self):
        p = preset()
        p["changes"] = [{"name": n, "label": n, "value": v} for n, v in
                        (("gPuckRolledBackMinFramesForRollbackShot", 7), ("gCFEnableEASHLInstruction", False), ("gPuckCoefRest", 0.6180123))]
        m, new = self.apply(GP.make(self.game, [p]))
        t = self.copy()
        t.m = bytes(m)
        self.assertEqual([t.setting(c["name"]).default for c in p["changes"][:2]], [7, False])
        load = self.game.setting("gPuckCoefRest").where
        self.assertAlmostEqual(new[load + 8 + struct.unpack("<i", t.read(load + 4, 4))[0]], 0.6180123, 6)
        self.assertEqual(len(new), 1)
        self.assertEqual(GP.check(self.game, [preset(knob="gPuckRolledBackMinFramesForRollbackShot", value=2.5)])[0]["error"][-14:], "a whole number")

    def test_switches_that_are_off(self):
        """Puck hops: 3 bytes change and nothing else. Then every switch that is off at once: all are on afterwards."""
        g, p = self.game, preset(knob="gDoPuckHops", value=True)
        e, = GP.make(g, [p])["mods"][0]["memory"]
        self.assertEqual((e["offset"], e["off"][:6], e["on"][:6], e["off"][6:] == e["on"][6:]), ("458560d", "4531c0", "41b001", True))
        self.assertEqual(g.m.count(bytes.fromhex(e["off"])), 1)
        self.assertEqual(GP.check(g, [p])[0], {"error": "", "defaults": {"gDoPuckHops": False}})
        self.assertEqual(GP.make(g, [preset(knob="gDoPuckHops", value=False)])["mods"][0]["memory"], [])
        off = [s for s, _, _ in g.all_settings() if s.type == "bool" and not s.default]
        self.assertGreater(len(off), 1000)
        off = [s for s in off if s.where is not None and not s.twin]
        self.assertEqual({g.read(s.where, 3) for s in off}, {GP.OFF})
        p["changes"] = [{"name": s.name, "label": s.name, "value": True} for s in off]
        d = GP.make(g, [p])
        self.assertEqual(GP.join(g, [d]), d)
        t = self.copy()
        t.m = bytes(self.apply(d)[0])
        self.assertEqual(len(t.m), len(g.m))
        for s in off:
            self.assertEqual(t.at_call(s.call, *g._how[s.call]), s._replace(default=True), s.name)

    def test_numbers_without_a_place_of_their_own(self):
        """All of them at once: the call of each goes to a step that holds the wanted number and ends at the same constructor."""
        g, p, want = self.game, preset(), {}
        for s, _, _ in g.all_settings():
            if s.where is None and (s.most is None or s.least is None or s.least <= s.most):
                v = next((x for x in (s.most, s.least, True) if x is not None and (s.type == "bool") == isinstance(x, bool) and not GP.same(s, x)), None)
                if v is not None:
                    want[s] = v
        self.assertGreater(len(want), 3900)
        p["changes"] = [{"name": s.name, "label": s.name, "value": v} for s, v in want.items()]
        d = GP.make(g, [p])
        self.assertEqual(GP.join(g, [d]), d)
        memory = {int(e["offset"], 16): bytes.fromhex(e["on"]) for e in d["mods"][0]["memory"]}
        self.assertLess(max(memory) + 16, GP.NEW + GP.PAGE + 1)
        for s, v in want.items():
            at = s.call + 5 + struct.unpack("<i", memory[s.call][1:])[0]
            code = memory[at]
            n = 9 if s.type == "float" else 6
            self.assertEqual((memory[s.call][0], code[:n], code[n]), (0xE8, GP._step(s.type, v), 0xE9), s.name)
            old = s.call + 5 + struct.unpack("<i", g.read(s.call + 1, 4))[0]
            self.assertEqual(at + n + 5 + struct.unpack("<i", code[n + 1:n + 5])[0], old, s.name)
        self.assertEqual((GP._step("float", .5).hex(), GP._step("int", 7).hex()), ("b80000003fc5f96ec0", "41b807000000"))      # mov eax; vmovd xmm0,eax | mov r8d

    def test_the_second_name_of_a_setting(self):
        """Another tool's list calls some settings by their label, which is another one of the game's names."""
        g = self.game
        self.assertEqual(g.setting("gBBSizeForPlayerControllerPuckTest").name, "gBBPaddingForPlayerControllerPuckTest")
        a, b = (preset(n, 3.0, knob="gBB" + n + "ForPlayerControllerPuckTest") for n in ("Padding", "Size"))
        self.assertEqual(GP.make(g, [a, b])["mods"][0]["memory"], GP.make(g, [a])["mods"][0]["memory"])
        b["changes"][0]["value"] = 4.0
        with self.assertRaises(GP.Refused):
            GP.make(g, [a, b])

    def test_all_settings(self):
        rows = self.game.all_settings()
        by = {s.name: (s, group) for s, group, _ in rows}
        self.assertEqual(len(by), len(rows))
        self.assertGreater(len(rows), 24_500)
        self.assertEqual(by["gPuckCoefRest"][1], "Physics/Materials")
        self.assertEqual(by["gACTOR_IsLeaving_NewMethod"][1], "AI/LineChange")      # its group comes from a register set long before
        self.assertEqual((by["gDoPuckHops"][0].default, by["gDoPuckHops"][1]), (False, "Physics/Puck/Hops"))
        self.assertEqual([by[n][0].default for n in ("gAvoidGoalieRadius", "gGoalieDumpPuckSpeed")], [2, 39])
        self.assertAlmostEqual(by["gAvoidGoalieRadius:2"][0].default, 4.8, 5)        # one name, two settings
        self.assertIsNotNone(by["gHUT_StreamlineModeEnter"][0].twin)                 # one setting, made twice
        # every setting offered by the editor must be one that can really be patched: a sample from the whole list
        pick = [s for s, _, _ in rows[::97] if s.where is not None]
        p = preset()
        p["changes"] = [{"name": s.name, "label": s.name, "value": (not s.default) if s.type == "bool" else s.least if s.least is not None and s.least != s.default else s.default} for s in pick]
        self.assertEqual(GP.check(self.game, [p])[0]["error"], "")
        d = GP.make(self.game, [p])
        m, new = self.apply(d)
        t = self.copy()
        t.m = bytes(m)
        for c, s in zip(p["changes"], pick):
            if s.type != "float":
                self.assertEqual(t.setting(s.name).default, c["value"], s.name)
            else:
                at = s.where + 8 + struct.unpack("<i", t.read(s.where + 4, 4))[0]
                self.assertEqual(new[at] if at in new else struct.unpack("<f", t.read(at, 4))[0], struct.unpack("<f", struct.pack("<f", c["value"]))[0], s.name)

    def test_import_finds_what_another_tool_tuned(self):
        """A copy changed the way other tuning tools do it: immediates in place, loads pointed at a
        constant or at padding in the code; plus a changed maximum and a change that is no tuning at all."""
        g, m = self.game, bytearray(self.game.m)
        names = ["gPuckCoefRest", "gPuckAngularDamping", "gPuckRolledBackMinFramesForRollbackShot", "gCFEnableEASHLInstruction", "gHustleStrengthMalus", "gDoPuckHops"]
        s = {n: g.setting(n) for n in names}
        code, size, place, _ = g.code
        pad = m.index(b"\xcc" * 16, place) + 3 & ~3
        pad += (code - place - pad) % 4

        def load(name, at, where=None):
            w = s[name].where if where is None else where
            m[g.place(w + 4, 4):g.place(w + 4, 4) + 4] = struct.pack("<i", at - w - 8)
        load("gPuckCoefRest", g.constant(0.65))
        m[pad:pad + 4] = struct.pack("<f", 0.0371234)
        load("gPuckAngularDamping", pad - place + code)
        load("gHustleStrengthMalus", g.constant(2.0))                       # outside its range (0 to 1)
        for n, v in (("gPuckRolledBackMinFramesForRollbackShot", 9), ("gCFEnableEASHLInstruction", 0)):
            p = g.place(s[n].where, 4)
            m[p:p + 4] = struct.pack("<i", v)
        p = g.place(s["gDoPuckHops"].where, 3)
        m[p:p + 3] = GP.ON
        text = m.index(b"gPuckCoefRest\0")
        m[text + 20] ^= 1
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "eboot.bin").write_bytes(m)
            found = GP.compare(g, Path(d) / "eboot.bin")
            self.assertEqual({c["name"]: c["value"] for c in found["changes"]},
                             {"gPuckCoefRest": 0.65, "gPuckAngularDamping": 0.0371234, "gPuckRolledBackMinFramesForRollbackShot": 9, "gCFEnableEASHLInstruction": False, "gDoPuckHops": True})
            self.assertEqual((len(found["refused"]), found["other"]), (1, 1))
            self.assertIn("gHustleStrengthMalus", found["refused"][0])
            a, b = GP.save_preset(Path(d) / "p", "My  Tuning!", found), GP.save_preset(Path(d) / "p", "My tuning", found)
            self.assertEqual([a.name, b.name], ["my-tuning.nhl27preset", "my-tuning-2.nhl27preset"])
            back = GP.load_preset(a)
            self.assertEqual([c["label"] for c in back["changes"]][-1:], ["Puck bounce"])
            self.assertEqual(GP.check(g, [back])[0]["error"], "")
            self.assertEqual(len(self.apply(GP.make(g, [back]))[1]), 1)
            (Path(d) / "eboot.bin").write_bytes(m[:-1])
            for bad in (Path(d) / "eboot.bin", a, Path(d) / "none"):
                with self.assertRaises((GP.Refused, OSError)):
                    GP.compare(g, bad)
        self.assertEqual(GP.compare(g, GAME)["changes"], [])

    def test_join_refuses_what_does_not_fit(self):
        a = GP.make(self.game, [self.bouncy])

        def other(**kw):
            d = json.loads(json.dumps(a))
            d["mods"][0]["name"] = "other"
            d["mods"][0]["memory"] = [{"offset": "4c05900", "off": self.game.read(0x4c05900, 4).hex(), "on": "00000000", **kw}]
            return d
        self.assertEqual(len(GP.join(self.game, [a, other()])["mods"]), 2)
        for bad in (a, {**other(), "version": "01.004.000"}, other(off="00" * 3), other(off="", on=""), other(offset="zz"),
                    other(off=bytes(x ^ 1 for x in self.game.read(0x4c05900, 4)).hex()), {"id": 1}, [],
                    other(offset="4c05806", off=self.game.read(0x4c05806, 4).hex())):
            with self.assertRaises(GP.Refused, msg=str(bad)[:200]):
                GP.join(self.game, [a, bad])


class BoardTests(unittest.TestCase):
    def setUp(self):
        from PySide6.QtGui import QGuiApplication
        self.app = QGuiApplication.instance() or QGuiApplication([])
        from app import presets_page
        self.P = presets_page
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        for name in ("Faceoff/kyty_emulator", "Faceoff/nhl27.env", "Faceoff/Faceoff.exe", "Faceoff/builds/rc9/kyty_emulator.exe", "Faceoff/_SaveData/PPSA34063/BeAGM0/DATA"):
            (self.dir / name).parent.mkdir(parents=True, exist_ok=True)
            (self.dir / name).write_bytes(b"")
        self.fo = self.dir / "Faceoff"
        self.board = presets_page.PresetsBoard(SimpleNamespace(home=store.Home(self.dir / "home")), self.fo / "_SaveData/PPSA34063", GAME)
        self.addCleanup(self.board._timer.stop)

    def wait(self, cond):
        end = time.time() + 30
        while not cond():
            self.assertLess(time.time(), end)
            self.app.processEvents()
            time.sleep(.01)

    @unittest.skipUnless((GAME / "eboot.bin").is_file(), "no game")
    def test_switch_build_and_start(self):
        b, home, FO = self.board, self.board.b.home, self.P.FO
        for windows in (False, True):
            running, started = [], []
            with mock.patch.object(self.P.emulator, "find_emulators", lambda: list(running)), mock.patch.object(FO, "WINDOWS", windows), \
                    mock.patch.object(FO, "start", lambda *a: started.append(a)), mock.patch.object(FO, "music_patch", lambda *a: None):
                home.save_settings(presets_on=[])
                b.refresh()
                self.wait(lambda: not b._state)
                self.assertEqual((b.info["text"], b.info["faceoff"]), ("READY", str(self.fo)))
                b.toggle("bouncy-puck")
                b.start()
                self.wait(lambda: b._state == "play" or b._wait_until)
                (fo, game, patch), cfg = started[0], self.fo / "builds/rc9/cfgPPSA34063.json"
                self.assertEqual((fo, game), (self.fo, GAME))
                self.assertEqual([m["name"] for m in json.loads(patch.read_text())["mods"]], ["Presets: Bouncy puck"])
                self.assertEqual(cfg.is_file(), windows)
                self.assertEqual(b.info["text"], "PRESS PLAY IN FACEOFF" if windows else "STARTING…")
                (self.fo / "play_log.txt").write_text("x\nSuccessfully applied cheat: Presets: Bouncy puck\n")
                running.append(1)
                b.poll()
                self.assertFalse(cfg.is_file())                                      # Faceoff's settings are as they were
                self.assertEqual((b.info["text"], b.info["active"], b.info["canStart"]), ("NHL 27 IS RUNNING", ["PRESETS: BOUNCY PUCK"], False))
                running.clear()
                b.poll()
                self.assertTrue(b.info["canStart"] and b.info["last"])
                if windows:                                                          # not played after all, and the window closed while it waits
                    for stop in (b.cancel, b.close):
                        b.start()
                        self.wait(lambda: b._state == "play")
                        self.assertTrue(cfg.is_file())
                        stop()
                        self.assertFalse(cfg.is_file())
                        b._state = ""
                with mock.patch.object(FO, "start", mock.Mock(side_effect=FO.Problem("does not start"))):
                    b.start()
                    self.wait(lambda: not b._state)
                self.assertEqual((b.info["error"], cfg.is_file()), ("DOES NOT START", False))

    def test_asks_before_presets_when_faceoff_can_go_online(self):
        b, FO = self.board, self.P.FO
        b._presets, b.game_dir = [{**preset("Mine"), "key": "k", "error": ""}], self.dir
        b.b.home.save_settings(presets_on=["k"])
        went, opened = [], []
        b._go = lambda: went.append(1)
        for windows, online, on, asks in ((True, True, True, True), (True, False, True, False), (False, True, True, False), (True, True, False, False)):
            (self.fo / FO.ONLINE_ID).unlink(missing_ok=True)
            if online:
                (self.fo / FO.ONLINE_ID).write_text("not read")
            b.b.home.save_settings(presets_on=["k"] if on else [])
            went.clear()
            with self.subTest(windows=windows, online=online, on=on), mock.patch.object(FO, "WINDOWS", windows), \
                    mock.patch.object(self.P.emulator, "find_emulators", lambda: []), mock.patch.object(FO, "start", lambda *a: opened.append(a)):
                b.start()
                self.assertEqual((b._state, len(went)), ("ask", 0) if asks else ("", 1))
                if asks:
                    b.toggle("k")                                                    # nothing changes under the question
                    self.assertEqual(b.info["on"], ["MINE"])
                    for what, goes in (("", 0), ("online", 0), ("offline", 1)):
                        b._state = "ask"
                        b.answer(what)
                        self.assertEqual((b._state, len(went)), ("", goes), what)
                    self.assertEqual([a[2] for a in opened], [None])                 # Faceoff was opened once, without a patch
                    b.answer("offline")                                              # no question open: nothing
                    self.assertEqual(len(went), 1)
        self.assertEqual((self.fo / FO.ONLINE_ID).read_text(), "not read")

    def test_asks_before_own_music_too(self):
        b, FO = self.board, self.P.FO
        b.game_dir, went = self.dir, []
        b._go = lambda: went.append(1)
        (self.fo / FO.ONLINE_ID).write_text("x")
        for windows, switch, used, asks in ((True, True, True, True), (True, True, False, False), (True, False, True, False), (False, True, True, False)):
            b.b.home.save_settings(presets_on=[], presets_music=switch)
            b.music_used, b._state = lambda: used, ""
            went.clear()
            with self.subTest(windows=windows, switch=switch, used=used), mock.patch.object(FO, "WINDOWS", windows), mock.patch.object(self.P.emulator, "find_emulators", lambda: []):
                b.start()
                self.assertEqual((b._state, len(went), b.info["ownMusic"]), ("ask", 0, True) if asks else ("", 1, False))

    def test_own_music_goes_online_with_a_new_faceoff(self):
        """Faceoff 0.73 takes several patch files: no question for music alone; with presets, only they stay out."""
        b, FO = self.board, self.P.FO
        cfg, online = self.windows([])
        online.write_text("x")
        b.music_used = lambda: True
        went = []
        for several, presets, asks in ((True, False, False), (True, True, True), (False, False, True)):
            b.b.home.save_settings(presets_on=["k"] if presets else [], presets_music=True)
            b._state = ""
            went.clear()
            with self.subTest(several=several, presets=presets), mock.patch.object(FO, "takes_several", lambda fo: several), \
                    mock.patch.object(b, "_start_worker", lambda *a: went.append(a)):
                b.start()
                self.assertEqual(b._state == "ask", asks)
                if several:
                    if asks:
                        b.answer("online")
                    self.wait(lambda: went)
                    self.assertEqual(went, [([], True, True)])
                    b._state = "play"
                    b.poll()                                                         # the ID is no reason to stop this start
                    self.assertEqual(b._state, "play")
                    self.assertFalse(b._locked)

    def test_a_changed_game_folder_stays_out_of_online_play(self):
        """A scorebug, headshots or team names: START asks as it does before presets, also with a Faceoff that takes several patches."""
        b, FO = self.board, self.P.FO
        went, opened, worked = [], [], []
        b._presets, b.game_dir = [], self.dir
        b.b.home.save_settings(presets_on=[], presets_music=True, play_online=True)
        for windows, online, changed, asks in ((True, True, True, True), (False, True, True, True), (True, False, True, False), (False, False, True, False), (True, True, False, False),
                                               (False, True, False, False)):
            b.game_changes, b._state, b._start_error = lambda: ["SCOREBUG", "HEADSHOTS"] if changed else [], "", ""
            worked.clear()
            opened.clear()
            with self.subTest(windows=windows, online=online, changed=changed), mock.patch.object(FO, "WINDOWS", windows), mock.patch.object(FO, "online_id", lambda fo: online), \
                    mock.patch.object(FO, "takes_several", lambda fo: True), mock.patch.object(self.P.emulator, "find_emulators", lambda: []), \
                    mock.patch.object(FO, "start", lambda *a: opened.append(a)), mock.patch.object(b, "_start_worker", lambda *a: worked.append(a)):
                b.start()
                self.assertEqual(b._state == "ask", asks)
                if not asks:
                    self.wait(lambda: worked)
                    self.assertEqual(worked, [([], True, online)])
                    continue
                self.assertEqual(b.info["gameChanges"], ["SCOREBUG", "HEADSHOTS"])
                self.assertEqual(worked, [])
                b.answer("online")
                if windows:                                                          # the folder is Faceoff's to choose: nothing is opened
                    self.assertEqual((b._state, worked, opened), ("", [], []))
                    self.assertIn("NORMAL GAME FOLDER", b.info["error"])
                else:
                    self.wait(lambda: worked)
                    self.assertEqual(worked, [([], True, True)])                     # the installed game goes online
                b._state = "ask"
                worked.clear()
                b.answer("offline")
                self.wait(lambda: worked)
                self.assertEqual(worked, [([], True, False)])
                self.assertFalse(b._locked)

    @unittest.skipUnless((GAME / "eboot.bin").is_file(), "no game")
    def test_a_changed_game_folder_is_held_offline_on_windows(self):
        b, FO, g = self.board, self.P.FO, GP.Game(GAME)
        b.game_changes = lambda: ["TEAM NAMES"]
        with mock.patch.object(FO, "WINDOWS", True), mock.patch.object(FO, "music_patch", lambda *a: None):
            b._found = self.fo
            self.assertIsNone(b.build([], True))                                     # no online play in this Faceoff at all
            (self.fo / FO.ONLINE_ID).write_text("x")
            with self.assertRaises(GP.Refused):                                      # it may go online and cannot be held
                b.build([], True)
            good = self.fo / "builds/rc9/assets/crosscrease/nhl27-crosscrease-trust.json"
            good.parent.mkdir(parents=True)
            good.write_text(json.dumps({"id": g.title, "version": g.version, "process": "eboot.bin", "mods": [{"name": "trust", "memory": [
                {"offset": "4c05900", "off": g.read(0x4c05900, 8).hex(), "on": "11" * 8}]}]}))
            b._presets = [{**preset("Mine"), "key": "k", "error": ""}]
            for several in (True, False):
                for on, names in (([], ["Offline only: changed game folder"]), (b._presets, ["Presets: Mine"])):
                    with self.subTest(several=several, on=len(on)), mock.patch.object(FO, "takes_several", lambda fo: several):
                        made = json.loads(b.build(on, True).read_text())
                        self.assertEqual([m["name"] for m in made["mods"]], names)
                        self.assertEqual(GP.join(g, [made]), made)
                        with self.assertRaises(GP.Refused):
                            GP.join(g, [made, json.loads(good.read_text())])
            alone = json.loads(b.build([], True).read_text())["mods"][0]["memory"]
            self.assertTrue(alone and all(e["off"] == e["on"] for e in alone))       # nothing in the game changes
            (self.fo / FO.ONLINE_ID).unlink()
            self.assertIsNotNone(b.build([], True))                                  # an ID made after START does not help either
            b.game_changes = lambda: []
            self.assertIsNone(b.build([], True))
        b.game_changes = lambda: ["TEAM NAMES"]
        with mock.patch.object(FO, "WINDOWS", False), mock.patch.object(FO, "music_patch", lambda *a: None):
            self.assertIsNone(b.build([], True))                                     # Linux: this app starts the game, offline

    def test_what_is_changed_in_the_game_folder(self):
        from app import scorebug_page as S
        board = S.ScorebugBoard.__new__(S.ScorebugBoard)
        home = store.Home(self.dir / "home2")
        board.b, board.root = SimpleNamespace(home=home), lambda: self.dir
        for made, kept, words in ((None, {"scorebug_made": "x"}, []), ({"old": False}, {"scorebug_made": "x", "heads_made": "", "names_made": "y"}, ["SCOREBUG", "TEAM NAMES"]),
                                  ({"old": True}, {"scorebug_made": "", "heads_made": "z", "names_made": ""}, ["HEADSHOTS"]), ({"old": False}, {"heads_made": ""}, ["CHANGED GAME FOLDER"])):
            home.save_settings(**kept)
            with mock.patch.object(S.GF, "state", lambda folder: made):
                self.assertEqual(S.ScorebugBoard.changes(board), words)

    def test_why_there_is_no_online_play_on_linux(self):
        b, FO = self.board, self.P.FO
        with mock.patch.object(FO, "WINDOWS", False), mock.patch.dict(os.environ, {"FACEOFF_IDENTITY": str(self.dir / "id.json")}):
            (self.dir / "id.json").write_text("x")
            self.assertEqual((b.info["canOnline"], b.info["noOnline"]), (False, True))       # the ID is there, this Faceoff is too old
            (self.fo / "online.py").write_text("")
            self.assertEqual((b.info["canOnline"], b.info["noOnline"]), (True, False))
            (self.dir / "id.json").unlink()
            self.assertEqual((b.info["canOnline"], b.info["noOnline"]), (False, False))
        with mock.patch.object(FO, "WINDOWS", True):
            self.assertFalse(b.info["noOnline"])

    def test_several_patches_are_read_from_the_emulator(self):
        FO = self.P.FO
        exe = self.fo / "kyty_emulator"
        for text, yes in (("--game-patch <json>   cheat file.", False), ("--game-patch <json>   cheat file. Can be given more than once.", True)):
            exe.write_text(text)
            with mock.patch.object(FO, "WINDOWS", False):
                self.assertEqual(FO.takes_several(self.fo), yes)
        exe.unlink()
        with mock.patch.object(FO, "WINDOWS", False):
            self.assertFalse(FO.takes_several(self.fo))

    @unittest.skipIf(sys.platform == "win32", "Linux")
    def test_linux_goes_online(self):
        """A made-up Faceoff package: its online.py makes the start file, the emulator gets both patch files, the file is gone afterwards."""
        b, FO = self.board, self.P.FO
        trust = self.fo / "assets/crosscrease/nhl27-crosscrease-trust.json"
        trust.parent.mkdir(parents=True)
        trust.write_text("{}")
        (self.fo / "nhl27.env").write_text("SCREEN=1280x720\nA=1\n")
        exe = self.fo / "kyty_emulator"
        exe.write_text('#!/bin/sh\n# Can be given more than once\nprintf "%s\\n" "$@"; cat "$CROSSCREASE_ONLINE_CONFIG"; echo "$CROSSCREASE_ONLINE_CONFIG" > where\n')
        exe.chmod(0o755)
        script = self.fo / "online.py"
        script.write_text("import sys\nopen(sys.argv[2], 'w').write('START FILE ' + sys.argv[3])\nprint('Player')\n")
        ident = self.dir / "id.json"
        music = self.dir / "music.json"
        with mock.patch.object(FO, "WINDOWS", False), mock.patch.dict(os.environ, {"FACEOFF_IDENTITY": str(ident), "XDG_RUNTIME_DIR": str(self.dir)}):
            self.assertFalse(FO.online_id(self.fo))
            ident.write_text("x")
            self.assertTrue(FO.online_id(self.fo) and FO.takes_several(self.fo))
            b._found = self.fo
            self.assertFalse(b._online())                                            # the switch is off at first
            b.toggleOnline()
            self.assertTrue(b._online())
            self.assertEqual(FO.start(self.fo, self.dir, music, online=True).wait(20), 0)
            said = (self.fo / "play_log.txt").read_text()
            self.assertIn(f"--network-connected\n--user-name\nPlayer\n--game-patch\n{trust}", said)
            self.assertIn(f"--game-patch\n{music}\n", said)
            self.assertIn(f"START FILE {self.dir}", said)
            self.assertFalse(Path((self.fo / "where").read_text().strip()).exists())
            script.write_text("import sys\nprint('the online server cannot be reached', file=sys.stderr)\nsys.exit(1)\n")
            with self.assertRaisesRegex(FO.Problem, "the online server cannot be reached"):
                FO.start(self.fo, self.dir, music, online=True)
            self.assertEqual(list(self.dir.glob("faceoff-online-*")), [])

    def test_an_online_id_after_a_start_with_music_only(self):
        b = self.board
        cfg, online = self.windows([])
        b.b.home.save_settings(presets_on=[])
        b.music_used = lambda: True
        with mock.patch.object(b, "build", lambda on, music: ((self.fo / self.P.FO.PATCH).write_text("{}"), self.fo / self.P.FO.PATCH)[1]):
            self.armed(b)
            self.assertEqual((b._state, cfg.is_file()), ("play", True))
            online.write_text("new")
            b.poll()
        self.assertEqual((b._state, cfg.is_file()), ("", False))

    def armed(self, b):
        """Presets on, START pressed on Windows, Faceoff open and waiting for PLAY."""
        b.start()
        if b._state == "ask":
            b.answer("offline")
        self.wait(lambda: b._state != "starting")

    def windows(self, started):
        b, FO = self.board, self.P.FO
        patch = self.fo / FO.PATCH
        for p in (mock.patch.object(FO, "WINDOWS", True), mock.patch.object(FO, "start", lambda *a: started.append(a[2])),
                  mock.patch.object(self.P.emulator, "find_emulators", lambda: []), mock.patch.object(self.P.GP, "Game", lambda root: SimpleNamespace(title="PPSA34063")),
                  mock.patch.object(b, "build", lambda on, music: (patch.write_text("{}"), patch)[1] if on else None)):
            p.start()
            self.addCleanup(p.stop)
        b._presets, b._found, b.game_dir = [{**preset("Mine"), "key": "k", "error": ""}], self.fo, self.dir
        b.b.home.save_settings(presets_on=["k"])
        return self.fo / "builds/rc9/cfgPPSA34063.json", self.fo / FO.ONLINE_ID

    def test_an_online_id_that_comes_after_start(self):
        started = []
        b = self.board
        cfg, online = self.windows(started)
        self.armed(b)
        b.poll()
        self.assertEqual((b._state, cfg.is_file()), ("play", True))
        online.write_text("new")
        b.poll()
        self.assertEqual((b._state, cfg.is_file(), b.info["error"]), ("", False, "FACEOFF HAS AN ONLINE ID NOW: PRESS START AGAIN"))
        b.start()
        self.assertEqual((b._state, cfg.is_file(), len(started)), ("ask", False, 1))
        b.answer("offline")
        self.wait(lambda: b._state == "play")
        b.poll()                                                                     # said offline: no second question
        self.assertEqual((b._state, cfg.is_file()), ("play", True))

    def test_nothing_of_an_earlier_start_is_left(self):
        started = []
        b = self.board
        cfg, online = self.windows(started)
        again = lambda: self.P.PresetsBoard(SimpleNamespace(home=b.b.home), self.fo / "_SaveData/PPSA34063", self.dir)
        for note in (True, False):                                                   # a crash: the next start of the program clears it, also without its note
            self.armed(b)
            self.assertTrue(cfg.is_file())
            if not note:
                b._note.unlink()
            again()
            self.assertNotIn("--game-patch", cfg.read_text() if cfg.is_file() else "", note)
            b._state = ""
        for what in ("online", "presets off"):                                       # Faceoff is opened without presets: really without
            self.armed(b)
            b._note.unlink()
            b._state = "ask" if what == "online" else ""
            b.b.home.save_settings(presets_on=["k"] if what == "online" else [])
            b.answer("online") if what == "online" else b.start()
            self.wait(lambda: b._state != "starting")
            self.assertEqual((started[-1], "--game-patch" in cfg.read_text()), (None, False), what)
            b._state = ""
            b.b.home.save_settings(presets_on=["k"])
        n = len(started)
        with mock.patch.object(self.P.FO, "disarm", mock.Mock(side_effect=self.P.FO.Problem("no"))):
            b._state = "ask"
            b.answer("online")                                                       # cannot be cleared: not opened
        self.assertEqual(len(started), n)
        self.assertIn("CANNOT BE CHANGED", b.info["error"])
        real = b.build
        b.build = lambda *a: (b.close(), real(*a))[1]                                # the window closes while START works
        b._state = "starting"
        b._start_worker(b._on(), False)
        self.assertEqual((len(started), "--game-patch" in cfg.read_text()), (n, False))

    def test_own_music_is_in_faceoff_while_the_app_is_open(self):
        """Windows: a game that Faceoff starts without START has the music too, as with the Music Manager before."""
        started, running, asked = [], [], []
        b, FO = self.board, self.P.FO
        cfg, online = self.windows(started)
        part = self.dir / "part.json"
        part.write_text("{}")
        (self.dir / "eboot.bin").write_bytes(b"x")
        used = [True]
        def build(on, music, name=FO.PATCH, part=None):
            (self.fo / name).write_text("{}")
            return self.fo / name
        def keep(root, start=False):
            asked.append(start)
            return part
        for p in (mock.patch.object(self.P.emulator, "find_emulators", lambda: list(running)), mock.patch.object(b, "build", build)):
            p.start()
            self.addCleanup(p.stop)
        b.music_keep, b.music_used = keep, lambda: used[0]
        b.b.home.save_settings(presets_on=[])
        names = lambda: [n for n in (FO.PATCH, FO.KEPT) if cfg.is_file() and n in cfg.read_text()]
        def look():
            b._keep_next = 0
            b.poll()
            self.wait(lambda: not b._keep_busy)
        look()
        self.assertEqual((names(), b.kept(), b.info["kept"], b.info["canStart"], asked), ([FO.KEPT], True, True, True, [False]))
        before = cfg.stat().st_mtime_ns
        look()
        self.assertEqual(cfg.stat().st_mtime_ns, before)                             # nothing to do: not written again

        running.append(1)                                                            # PLAY in Faceoff, and once more after that
        b.poll()
        self.wait(lambda: True in asked)                                             # the music waits for this game
        look()
        self.assertEqual(names(), [FO.KEPT])
        running.clear()
        look()
        self.assertEqual(names(), [FO.KEPT])

        b.b.home.save_settings(presets_on=["k"])                                     # START puts the presets in, for this one game only
        b.start()
        self.wait(lambda: b._state == "play")
        self.assertEqual((names(), b.kept()), ([FO.PATCH], False))
        b.poll()
        self.assertEqual(names(), [FO.PATCH])
        running.append(1)
        b.poll()
        self.wait(lambda: not b._keep_busy)
        self.assertEqual(names(), [FO.KEPT])
        running.clear()
        b.b.home.save_settings(presets_on=[])

        for name, off, back in (("switch", lambda: b.b.home.save_settings(presets_music=False), lambda: b.b.home.save_settings(presets_music=True)),
                                ("no own music", lambda: used.__setitem__(0, False), lambda: used.__setitem__(0, True)),
                                ("online, old Faceoff", lambda: online.write_text("new"), online.unlink)):
            off()
            b.poll()                                                                 # at once, not with the next look
            self.assertEqual((names(), b.kept()), ([], False), name)
            back()
            look()
            self.assertEqual(names(), [FO.KEPT], name)

        online.write_text("new")
        with mock.patch.object(FO, "takes_several", lambda fo: True):                # the rules of online play are those of START
            look()
            self.assertEqual(names(), [FO.KEPT])
            b.game_changes = lambda: ["SCOREBUG"]
            b.poll()
            self.assertEqual(names(), [])
            b.game_changes = lambda: []
        online.unlink()

        b.music_keep = mock.Mock(side_effect=self.P.GP.Refused("does not fit"))      # a game that our code does not know: it must start all the same
        look()
        look()
        self.assertEqual((names(), b.info["keepError"]), ([], "DOES NOT FIT"))
        b.music_keep = keep
        look()
        self.assertEqual((names(), b.info["keepError"]), ([FO.KEPT], ""))

        cfg.write_text(json.dumps({"emu": {"env": {}, "extra_args": '--game-patch "C:/x/other.json"'}}))      # somebody else's stays
        look()
        self.assertEqual((FO.named_patch(json.loads(cfg.read_text())["emu"]["extra_args"]).name, b.kept()), ("other.json", False))
        cfg.unlink()
        look()
        self.assertEqual(names(), [FO.KEPT])

        slow = threading.Event()                                                     # START while the other thread is at work: START's file wins
        b.music_keep = lambda root, start=False: (slow.wait(10), part)[1]
        b._keep_next = 0
        b.poll()
        b.start()
        self.wait(lambda: b._state == "play")
        slow.set()
        self.wait(lambda: not b._keep_busy)
        self.assertEqual(names(), [FO.PATCH])
        b.cancel()
        b.music_keep = keep
        look()
        self.assertEqual(names(), [FO.KEPT])
        b.close()                                                                    # Faceoff is as it was
        self.assertEqual((cfg.exists(), b._note.exists()), (False, False))
        look()
        self.assertEqual(cfg.exists(), False)

    def test_own_music_stays_out_of_faceoff_elsewhere(self):
        b = self.board
        b.music_keep, b.music_used = mock.Mock(), lambda: True
        with mock.patch.object(self.P.emulator, "find_emulators", lambda: []), mock.patch.object(self.P.FO, "WINDOWS", False):
            b.poll()
        b.allow_start = False                                                        # the picture scripts
        with mock.patch.object(self.P.emulator, "find_emulators", lambda: []), mock.patch.object(self.P.FO, "WINDOWS", True):
            b.poll()
        self.assertEqual((b._keep_busy, b.music_keep.called), (False, False))

    @unittest.skipUnless((GAME / "eboot.bin").is_file(), "no game")
    def test_presets_hold_the_places_of_online_play(self):
        b, FO, g = self.board, self.P.FO, GP.Game(GAME)
        at = 0x4c05900
        def trust(name, **kw):
            p = self.fo / f"builds/{name}/assets/crosscrease/nhl27-crosscrease-trust.json"
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(json.dumps({"id": g.title, "version": g.version, "process": "eboot.bin", "mods": [{"name": "trust", "memory": [
                {"offset": f"{at:x}", "off": g.read(at, 8).hex(), "on": "11" * 8}]}], **kw}))
            return p
        good = trust("rc9")
        trust("rc8", version="01.000.000")
        trust("rc7").write_text("{broken")
        b._presets = [{**preset("Mine"), "key": "k", "error": ""}]
        with mock.patch.object(FO, "music_patch", lambda *a: None):
            made = json.loads(b.build(b._presets, False).read_text())
        last = made["mods"][0]["memory"][-1]
        self.assertEqual((last["offset"], last["off"], last["on"]), (f"{at:x}", g.read(at, 8).hex(), g.read(at, 8).hex()))
        self.assertEqual(len(made["mods"][0]["memory"]), len(GP.make(g, b._presets)["mods"][0]["memory"]) + 1)
        with self.assertRaises(GP.Refused):                                          # the two together
            GP.join(g, [made, json.loads(good.read_text())])
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "music"))
        import game_patch
        music = self.dir / FO.MUSIC
        game_patch.update(str(GAME), str(music), 27127)                              # the real one of the music
        with mock.patch.object(FO, "music_patch", lambda *a: music):
            for on, names in (([], ["Music Manager"]), (b._presets, ["Presets: Mine", "Music Manager"])):
                made = json.loads(b.build(on, True).read_text())
                self.assertEqual([m["name"] for m in made["mods"]], names)
                self.assertEqual(GP.join(g, [made]), made)
                with self.assertRaises(GP.Refused):
                    GP.join(g, [made, json.loads(good.read_text())])
                with mock.patch.object(FO, "takes_several", lambda fo: True):
                    made = json.loads(b.build(on, True).read_text())
                if on:
                    with self.assertRaises(GP.Refused):                              # presets never go online
                        GP.join(g, [made, json.loads(good.read_text())])
                else:
                    self.assertEqual(len(GP.join(g, [made, json.loads(good.read_text())])["mods"]), 2)

    @unittest.skipUnless((GAME / "eboot.bin").is_file(), "no game")
    def test_the_music_managers_patch_is_joined(self):
        b, FO = self.board, self.P.FO
        g = GP.Game(GAME)
        music = self.dir / FO.MUSIC
        other = GP.make(g, [preset(knob="gPuckAngularDamping", value=0.04)])
        other["mods"][0]["name"] = "Music Manager"
        music.write_text(json.dumps(other))
        b._presets = [{**preset("Mine"), "key": "k", "error": ""}]
        with mock.patch.object(FO, "music_patch", lambda *a: music):
            self.assertEqual([m["name"] for m in json.loads(b.build(b._presets, True).read_text())["mods"]], ["Presets: Mine", "Music Manager"])
            self.assertEqual(len(json.loads(b.build([], True).read_text())["mods"]), 1)
            self.assertIsNone(b.build([], False))
            music.write_text("[]")
            with self.assertRaises(GP.Refused):
                b.build(b._presets, True)

    def test_lists(self):
        """BASICS first, a search looks everywhere and goes back, what is not match play shows only when asked."""
        from app import tuning_page as T
        t = T.TuningBoard(self.board.b, self.board)
        self.addCleanup(t._timer.stop)

        def s(name, group, label):
            return GP.Setting(name, "float", 0.5, 0.0, 1.0, 1, 1, 1), group, label
        t._on_read((("PPSA34063", "01.003.001"), t._named([
            s("gMaxPokeDist", "AI/Poke", "Max Poke Dist PK"), s("gPuckCoefRest", "Physics/Materials", "Puck Material Coeff Rest"),
            s("gCF_ExpGain_Poke", "CoachingFeedback/TrainingCategories", "CF Exp Gain Poke"), s("gCrossbarCoefRest", "Physics/Materials", "Crossbar Coef Rest")])))
        names = lambda: t.list.names
        self.assertEqual((t.info["area"], set(names())), ("*basics", {"gPuckCoefRest", "gCrossbarCoefRest"}))
        self.assertEqual([x["count"] for x in t.info["areas"] if x["key"] == "=Puck"], [1])
        t.setArea("=Puck")
        self.assertEqual((names(), t.field("gPuckCoefRest", "label"), t.field("gPuckCoefRest", "area")), (["gPuckCoefRest"], "Puck bounce", "Puck"))
        self.assertIn("Name in the game: gPuckCoefRest", t.field("gPuckCoefRest", "tip"))
        t.search("poke")
        self.assertEqual((names(), t.info["area"], t.info["sides"]), (["gMaxPokeDist"], "", 1))
        self.assertEqual(t.field("gMaxPokeDist", "label"), "Maximum poke distance penalty kill")
        self.assertIn("Max Poke Dist PK", t.field("gMaxPokeDist", "tip"))
        t.toggleMore()
        self.assertEqual(len(names()), 2)
        t.setArea("Coach feedback: training categories")
        t.toggleMore()                                                               # its area is gone: back to all
        self.assertEqual((names(), t.info["area"]), (["gMaxPokeDist"], ""))
        t.setArea("=Puck")
        t.search("material coeff")                                                   # the game's own words still find it
        self.assertEqual(names(), ["gPuckCoefRest"])
        t.search("")
        self.assertEqual((names(), t.info["area"]), (["gPuckCoefRest"], "=Puck"))
        t.setValue("gCF_ExpGain_Poke", "0.7")                                        # what is in the preset always shows
        t.setArea("*draft")
        self.assertEqual(names(), ["gCF_ExpGain_Poke"])

    def test_basics(self):
        """The list is well formed; with the game there, every setting exists and can be changed."""
        from nhl27core import tuningtext as TT
        b = TT.basics()
        self.assertGreater(len(b), 200)
        self.assertEqual(len({(x.group, x.title) for x in b.values()}), len(b))
        self.assertFalse([x for x in b.values() if len(x.title) > 46 or len(x.tip) > 200])
        for bad in ("gA\tTitle\tTip", "= G\ngA\tTitle", "= G\ngA\tT\tt\ngA\tT\tt"):
            with self.assertRaises(ValueError):
                TT.read(bad)
        for raw, want in (("gStepUp_Target_DistToPC", "Step up target distance to puck carrier"), ("Use Predicted Launch Vel - NHL27 paranoia", "Use predicted launch velocity"),
                          ("DSK Max Ang Close PC", "DSK maximum angle close puck carrier"), ("Base Energy Drop Be AGM", "Base energy drop franchise")):
            self.assertEqual(TT.spell(raw), want)
        if (GAME / "eboot.bin").is_file():
            have = {s.name: s for s, _, _ in GP.Game(GAME).all_settings()}
            self.assertEqual([n for n in b if n not in have], [])
            self.assertEqual([n for n, x in b.items() if (have[n].type == "bool") != ("OFF =" in x.tip)], [])

    def test_editor(self):
        from app import tuning_page as T
        for kind, text, want in (("float", "0,65", 0.65), ("float", "-.5", -0.5), ("int", "7", 7), ("int", "1e2", 100), ("bool", "ON", True)):
            self.assertEqual(T.parse(kind, text), want)
        for kind, text in (("float", ""), ("float", "-"), ("float", "nan"), ("float", "1.2.3"), ("int", "2.5"), ("float", "0x10")):
            with self.assertRaises(GP.Refused):
                T.parse(kind, text)
        said = []
        self.board.b.toast = SimpleNamespace(emit=lambda *a: said.append(a))
        t = T.TuningBoard(self.board.b, self.board)
        self.addCleanup(t._timer.stop)

        def s(name, kind, default, least=None, most=None):
            return GP.Setting(name, kind, default, least, most, 1, 1), "AI/Goalie/X", name + " label"
        t._on_read((("PPSA34063", "01.003.001"), t._named([s("a", "float", 0.5, 0.0, 1.0), s("b", "int", 3, 1, 9), s("c", "bool", True)])))
        t.setArea("")
        self.assertEqual([x["label"] for x in t.info["areas"]], ["BASICS", "ALL SETTINGS", "★ FAVOURITES", "IN THIS PRESET", "GOALIE"])
        t.setValue("a", "2")
        self.assertEqual(t.info["areas"][3]["count"], 1)
        self.assertFalse(t.draft["canSave"])
        t.setValue("a", "0.25")
        t.setValue("b", "4")
        t.flip("c")
        t.toggleTested()
        self.assertEqual(t.draft["problem"], "NEEDS A NAME")
        t.setText("name", "Mine")
        t.setText("author", "Me")
        t._keep()                                                                    # the draft is still there after a restart
        again = T.TuningBoard(self.board.b, self.board)
        self.assertEqual(again._d, t._d)
        with mock.patch.object(self.board, "refresh"):
            t.save()
            f = self.dir / "home/presets/mine.nhl27preset"
            p = GP.load_preset(f)
            self.assertEqual(([c["value"] for c in p["changes"]], p["author"], p["tested"]), ([0.25, 4, False], "Me", True))
            t.setValue("b", "5")                                                     # saving again changes the same file, and it is no longer tested
            t.save()
        p = GP.load_preset(f)
        self.assertEqual((p["changes"][1]["value"], p["tested"], len(list(f.parent.glob("*.nhl27preset")))), (5, False, 1))
        self.assertEqual(t._blank()["author"], "Me")
        # a preset for an older game: what no longer exists is named and stops the save, and its "tested" does not count
        self.board._presets = [{**p, "key": "my/old", "mine": True, "version": "01.000.000", "tested": True, "changes": p["changes"] + [{"name": "gone", "label": "Gone", "value": 1}]}]
        t.edit("my/old")
        self.assertEqual((t.draft["tested"], t.draft["canSave"]), (False, False))
        self.assertIn("NOT IN THIS GAME", t.draft["problem"])
        t.setValue("gone", "")
        self.assertTrue(t.draft["canSave"])

    def test_export(self):
        said = []
        self.board.b.toast = SimpleNamespace(emit=lambda *a: said.append(a))
        p = GP.load_preset(GP.BUILT_IN / "bouncy-puck.nhl27preset")
        self.board._presets = [{**p, "key": "bouncy-puck", "mine": False}]
        self.board.exportFile("bouncy-puck", (self.dir / "a b.nhl27preset").as_uri())
        self.assertEqual(GP.load_preset(self.dir / "a b.nhl27preset"), p)
        (self.dir / "there.nhl27preset").write_text("keep")
        self.board.exportFile("bouncy-puck", str(self.dir / "there"))                # never over a file the dialog did not ask about
        self.assertEqual(((self.dir / "there.nhl27preset").read_text(), said[-1][1]), ("keep", "error"))


if __name__ == "__main__":
    unittest.main()
