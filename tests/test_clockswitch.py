"""The clock that follows the clubs: its new code is run step by step here, from the bytes the game gets."""
import os
import unittest

from nhl27core.gamefiles import clockskin as C, clockswitch as W, scorebug as SB

GAME = os.environ.get("NHL27FM_TEST_GAME")


class Old(Exception):
    """The switch is past: the game's own code goes on."""


class Thing(dict):
    """An object that keeps what is set and writes down what is called."""

    def __init__(self, log, name="", **kw):
        super().__init__(kw)
        self.log, self.name = log, name


def run(code, before, method, this, *args):
    """The code in front of the game's own (`before`: the same class without it) -> the deepest pile of values."""
    _, _, _, start, size = code.bodies[code.methods[method]]
    p, pile, most = start + 2, [], 0
    regs, steps = [this, *args], {a: (z, op, v) for a, z, op, v in straight(code, start + 2, start + size)}
    old = start + size - before.bodies[before.methods[method]][4] + 2
    while True:
        if p == old:
            assert not pile
            raise Old(most)
        z, op, v = steps[p]
        word = code.word(v) if op in (0x66, 0x61, 0x5D, 0x4A, 0x4F) else None
        if 0xD0 <= op <= 0xD3:
            pile.append(regs[op - 0xD0])
        elif op == 0x66:
            pile.append(pile.pop().get(word))
        elif op == 0x61:
            x, o = pile.pop(), pile.pop()
            o[word] = x
            if o.name:
                o.log.append((o.name, word, x))
        elif op in (0x24, 0x25):
            pile.append(v if op == 0x25 and v < 1 << 31 else v - (1 << 32) if op == 0x25 else v - 256 if v > 127 else v)
        elif op == 0x2C:
            pile.append(code.words[v].decode())
        elif op == 0xAB:
            pile.append(pile.pop() == pile.pop())
        elif op in (0x11, 0x12):
            if bool(pile.pop()) == (op == 0x11):
                z += v
        elif op in (0x20, 0x26, 0x27):
            pile.append({0x20: None, 0x26: True, 0x27: False}[op])
        elif op == 0x5D:
            pile.append(Thing(this.log, "", **{word: word, "package": code.words[code.spaces[code.names[v][1]][1]].decode()}))
        elif op == 0x55:
            its = [pile.pop() for _ in range(2 * v)][::-1]
            pile.append(dict(zip(its[::2], its[1::2])))
        elif op == 0x4A:
            n = code.b[z - 1]
            given = [pile.pop() for _ in range(n)][::-1]
            where = pile.pop()
            pile.append(Thing(this.log, where["package"] if word == W.WDGT else "", given=given))
            if word == W.WDGT:
                this.log.append(("new", where["package"], given[1]["given"][1]))
        elif op == 0x4F:
            given = [pile.pop() for _ in range(code.b[z - 1])][::-1]
            o = pile.pop()
            o.log.append((o.name, word, *given))
        elif op == 0x47:
            assert not pile
            return most
        else:
            raise AssertionError(hex(op))
        most, p = max(most, len(pile)), z


def straight(code, a, end):
    code.p = a
    while code.p < end:
        at, op, v = code.p, code.u8(), 0
        if op in C._ONE:
            v = code.num()
        elif op in C._TWO:
            v = code.num()
            code.num()
        elif op in (0x24, 0x65):
            v = code.u8()
        elif 0x0C <= op <= 0x1A:
            v = int.from_bytes(code.b[code.p:code.p + 3], "little", signed=True)
            code.p += 3
        elif op in (0x1B, 0xEF):
            return
        yield at, code.p, op, v


@unittest.skipUnless(GAME, "needs a game folder")
class Switch(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.own = SB.original(GAME)
        rows, line = C.skin(cls.own, front=True), C.skin(cls.own, front=True, back=True, logos=True)
        cls.new = W.join(cls.own, [rows, line, cls.own], {"BOS": 1, "MTL": 2}, [{}, {"scoreclock_hive_texture": "ut_objective_lock"}, {}], [(0, 0), (-40, 998), (0, 0)])
        cls.pieces = {}
        body = SB.unpack(cls.new)[1]
        for kind, _, a, b in SB.parts(body):
            if kind == SB.CODE:
                h = body.index(b"\0", a + 4) + 1
                cls.pieces.setdefault(body[a + 4:h - 1].decode(), []).append(body[h:b])
        cls.code = C.Code(cls.pieces["nhl/tin/widgets/scoreclock/ScoreclockWdgt"][0])
        cls.before = C.Code(cls.pieces["nhl/tin/widgets/scorecloc3/ScoreclockWdgt"][0])      # a copy of the game's own

    def setUp(self):
        self.log = []
        self.this = Thing(self.log, _mainMount={}, _currentType=0, _isOverEntity=False, _typeAnimCompleteCallback="cb")
        self.this["_mainMount"] = Thing(self.log)

    def go(self, method, *args):
        """True when the switch has done it all, False when the game's own code goes on."""
        del self.log[:]
        try:
            deep = run(self.code, self.before, method, self.this, *args)
            done = True
        except Old as e:
            deep, done = e.args[0], False
        most = self.code.bodies[self.code.methods[method]][0]
        self.code.p = most
        self.assertLessEqual(deep, self.code.num())
        return done

    def data(self, away, home):
        return Thing(self.log, awayTeamAcronym=away, homeTeamAcronym=home)

    def made(self):
        return next((x[1:] for x in self.log if x[0] == "new"), None)

    def test_every_copy_is_whole(self):
        for name, its in self.pieces.items():
            self.assertEqual(len(its), 1, name)
            if name.startswith("nhl/tin/widgets/scoreclock/"):
                for i in "123":
                    self.assertIn(name.replace("scoreclock/", f"scorecloc{i}/", 1), self.pieces)
        for name, (piece,) in self.pieces.items():
            if "/scorecloc2/" in name:
                self.assertNotIn(b"widgets.scoreclock", piece)
                self.assertNotIn(b"scoreclock_hive_texture", piece)

    def test_clubs(self):
        for away, home, k, spot in (("TOR", "EDM", 1, (0, 0)), ("BOS", "EDM", 2, (-40, 998)), ("EDM", "BOS", 2, (-40, 998)), ("BOS", "MTL", 3, (0, 0)), ("MTL", "BOS", 2, (-40, 998)), (None, "MTL", 3, (0, 0))):
            self.setUp()
            d = self.data(away, home)
            self.assertTrue(self.go("set updateData", d))
            self.assertEqual(self.made(), (f"nhl.tin.widgets.scorecloc{k}", {"x": spot[0], "y": spot[1]}))
            self.assertEqual([x[1:] for x in self.log if x[0] not in ("", "new")], [("setTypeAnimCompleteCB", "cb"), ("isOverEntity", False), ("updateData", d), ("setType", 0)])
            self.assertLess(self.this["_mainMount"]["x"], -4000)

    def test_before_the_clubs_are_known(self):
        self.assertFalse(self.go("set updateData", self.data("", "")))
        self.assertFalse(self.go("animIn", "how"))
        self.assertFalse(self.go("setType", 1))
        self.this["_currentType"] = 1                       # what the game's own code then does
        self.assertTrue(self.go("set updateData", self.data("TOR", "BOS")))
        self.assertEqual([x[1:] for x in self.log[-2:]], [("setType", 1), ("animIn", None)])

    def test_handed_on(self):
        self.go("set updateData", self.data("TOR", "BOS"))
        for name, n in W.CALLS.items():
            self.assertTrue(self.go(name, *"abc"[:n]), name)
            self.assertEqual(self.log[-1], ("nhl.tin.widgets.scorecloc2", name, *"abc"[:n]))
        self.assertTrue(self.go("set isOverEntity", True))
        self.assertEqual(self.log[-1], ("nhl.tin.widgets.scorecloc2", "isOverEntity", True))
        d = self.data("TOR", "BOS")
        self.assertTrue(self.go("set updateData", d))
        self.assertEqual(self.log, [("nhl.tin.widgets.scorecloc2", "updateData", d)])
        self.assertFalse(self.go("dispose"))

    def test_other_clubs_later(self):
        self.go("set updateData", self.data("TOR", "BOS"))
        self.go("setType", 1)
        self.go("animIn", None)
        self.assertTrue(self.go("set updateData", self.data("TOR", "EDM")))
        self.assertEqual(self.log[:3], [("nhl.tin.widgets.scorecloc2", "visible", False), ("nhl.tin.widgets.scorecloc2", "dispose"), ("new", "nhl.tin.widgets.scorecloc1", {"x": 0, "y": 0})])
        self.assertEqual([x[1:] for x in self.log[-2:]], [("setType", 1), ("animIn", None)])
        self.go("animOut", None)
        self.go("set updateData", self.data("TOR", "MTL"))
        self.assertEqual(self.log[-1][1:], ("setType", 1))

    def test_refused(self):
        self.assertRaises(SB.ScorebugError, W.join, self.own, [self.own], {"BOS": 1})
        self.assertRaises(SB.ScorebugError, W.join, self.own, [self.own] * (W.MOST + 1), {})


if __name__ == "__main__":
    unittest.main()
